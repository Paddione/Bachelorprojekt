// cbm-csharp-refs.cs — Symbolbindungen eines Unity-Projekts als JSON-Zeilen.
//
// Aufruf: cbm-csharp-refs <Unity-Projekt> <Bee-Ordner *E.dag>; Dateiliste (relativ, je Zeile) auf stdin.
// Dateien außerhalb des Projekts (../…) werden nur gelesen und liefern allein die Zeilen K.
// Kompiliert die Assemblies des Projekts mit dem Roslyn und den Referenzlisten von Unity,
// ohne etwas zu schreiben. Ausgabezeilen (Tab-getrennt):
//   F <datei> <fehler> <erste Fehlermeldung|->           Datei gelesen, Zahl der Kompilierfehler; 4. Spalte = erste
//                                                        Error-Diagnostic (nach SourceSpan-Start, dann Id), einzeilig,
//                                                        auf 300 Zeichen gekürzt; "-" wenn kein Fehler (Spalte bleibt
//                                                        immer vorhanden, Parser auf Spalte 3 bleiben kompatibel)
//   D <datei> <bezeichner,...>                          Namen in abgeschaltetem Präprozessor-Code
//   R <art> <quelldatei> <quellmitglied> <zieldatei> <zielmitglied> <zeile> <text>
//   U <datei> <mitglied>                                von Unity aufgerufene Methode
//   E <datei> <mitglied>                                öffentliche statische Methode ohne Parameter (-executeMethod)
//   N <datei> <mitglied> <zeile> <typ> <öffentlich 0|1> Feld
//   K <datei> <mitglied> <art>                          Deklaration: class, struct, property, enum_member, …
// Mitglied = Typkette plus Name, z. B. "Shot.Touch"; leer = Dateiebene.
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;

static class Refs
{
    static readonly Dictionary<SyntaxTree, string> PathOf = new Dictionary<SyntaxTree, string>();

    static int Main(string[] args)
    {
        Directory.SetCurrentDirectory(args[0]);
        var dag = args[1];
        var files = new List<string>();
        for (string l; (l = Console.In.ReadLine()) != null;) if (l.Length > 0) files.Add(l);

        var outside = files.Where(f => f.StartsWith("../", StringComparison.Ordinal)).ToList();
        files = files.Except(outside).ToList();

        var owner = Owners(files);
        var output = new StringBuilder();
        var done = new Dictionary<string, CSharpCompilation>();
        var groups = files.GroupBy(owner).ToDictionary(g => g.Key, g => g.ToList());
        foreach (var name in groups.Keys.ToList()) Build(name, dag, groups, done, new HashSet<string>());

        var parts = files.AsParallel().AsOrdered().Select(f =>
        {
            var compilation = done[owner(f)];
            var tree = compilation.SyntaxTrees.First(t => PathOf[t] == f);
            return new Walker(compilation.GetSemanticModel(tree), tree, f).Run();
        });
        foreach (var part in parts) output.Append(part);
        foreach (var f in outside)
            foreach (var node in CSharpSyntaxTree.ParseText(File.ReadAllText(f)).GetRoot().DescendantNodes()) Walker.Declare(output, f, node);
        using (var stdout = new StreamWriter(Console.OpenStandardOutput(), new UTF8Encoding(false))) stdout.Write(output);
        return 0;
    }

    /// Nächstes asmdef oberhalb der Datei, sonst Unitys Standard-Assemblies.
    static Func<string, string> Owners(List<string> files)
    {
        var asmdefs = Directory.GetFiles("Assets", "*.asmdef", SearchOption.AllDirectories).ToDictionary(
            p => Path.GetDirectoryName(p).Replace('\\', '/') + "/",
            p => Regex.Match(File.ReadAllText(p), "\"name\"\\s*:\\s*\"([^\"]+)\"").Groups[1].Value);
        return f => asmdefs.Where(a => f.StartsWith(a.Key, StringComparison.Ordinal))
            .OrderByDescending(a => a.Key.Length).Select(a => a.Value).FirstOrDefault()
            ?? (("/" + f).Contains("/Editor/") ? "Assembly-CSharp-Editor" : "Assembly-CSharp");
    }

    static CSharpCompilation Build(string name, string dag, Dictionary<string, List<string>> groups,
        Dictionary<string, CSharpCompilation> done, HashSet<string> open)
    {
        if (done.TryGetValue(name, out var known)) return known;
        if (!open.Add(name)) throw new InvalidOperationException("Zyklus bei " + name);
        var defines = new List<string>();
        var references = new List<MetadataReference>();
        var language = LanguageVersion.CSharp9;
        bool isUnsafe = false;
        foreach (var raw in File.ReadLines(Path.Combine(dag, name + ".rsp")))
        {
            if (raw.StartsWith("-define:")) defines.Add(raw.Substring(8));
            else if (raw.StartsWith("-langversion:")) LanguageVersionFacts.TryParse(raw.Substring(13), out language);
            else if (raw.StartsWith("-unsafe") || raw.StartsWith("/unsafe")) isUnsafe = true;
            else if (raw.StartsWith("-r:"))
            {
                var path = raw.Substring(3).Trim('"');
                var leaf = Path.GetFileName(path).Replace(".ref.dll", "").Replace(".dll", "");
                if (path.StartsWith("Library/") && groups.ContainsKey(leaf))
                    references.Add(Build(leaf, dag, groups, done, open).ToMetadataReference());
                else references.Add(MetadataReference.CreateFromFile(path));
            }
        }
        var parse = new CSharpParseOptions(language, DocumentationMode.None, SourceCodeKind.Regular, defines);
        var trees = groups[name].AsParallel().AsOrdered()
            .Select(f => (f, t: CSharpSyntaxTree.ParseText(File.ReadAllText(f), parse, f))).ToList();
        foreach (var (f, t) in trees) PathOf[t] = f;
        var options = new CSharpCompilationOptions(OutputKind.DynamicallyLinkedLibrary, allowUnsafe: isUnsafe);
        return done[name] = CSharpCompilation.Create(name, trees.Select(t => t.t), references, options);
    }

    sealed class Walker
    {
        readonly SemanticModel model;
        readonly SyntaxTree tree;
        readonly string file;
        readonly StringBuilder o = new StringBuilder();
        readonly HashSet<string> seen = new HashSet<string>();

        public Walker(SemanticModel model, SyntaxTree tree, string file) { this.model = model; this.tree = tree; this.file = file; }

        public string Run()
        {
            var root = tree.GetRoot();
            var diagnostics = model.GetDiagnostics().Where(d => d.Severity == DiagnosticSeverity.Error)
                .OrderBy(d => d.Location.SourceSpan.Start).ThenBy(d => d.Id, StringComparer.Ordinal).ToList();
            var first = "-";
            if (diagnostics.Count > 0)
            {
                first = Regex.Replace(diagnostics[0].Id + ": " + diagnostics[0].GetMessage(), @"[\t\r\n]+", " ").Trim();
                if (first.Length > 300) first = first.Substring(0, 300);
            }
            o.Append("F\t").Append(file).Append('\t').Append(diagnostics.Count).Append('\t').Append(first).Append('\n');
            var off = root.DescendantTrivia(descendIntoTrivia: true).Where(t => t.IsKind(SyntaxKind.DisabledTextTrivia))
                .SelectMany(t => Regex.Matches(t.ToString(), @"[A-Za-z_]\w*").Cast<Match>().Select(m => m.Value)).Distinct().ToList();
            if (off.Count > 0) o.Append("D\t").Append(file).Append('\t').Append(string.Join(",", off)).Append('\n');

            foreach (var node in root.DescendantNodes())
            {
                Declare(o, file, node);
                switch (node)
                {
                    case SimpleNameSyntax name: Name(name); break;
                    case BaseObjectCreationExpressionSyntax made: Creation(made, model.GetSymbolInfo(made).Symbol); break;
                    case ConstructorInitializerSyntax init: Emit("CALLS", init, model.GetSymbolInfo(init).Symbol); break;
                    case ElementAccessExpressionSyntax _:
                    case ElementBindingExpressionSyntax _: Emit("USAGE", node, model.GetSymbolInfo(node).Symbol); break;
                    case BinaryExpressionSyntax _:
                    case PrefixUnaryExpressionSyntax _:
                    case PostfixUnaryExpressionSyntax _:
                    case CastExpressionSyntax _:
                        if (model.GetSymbolInfo(node).Symbol is IMethodSymbol { MethodKind: MethodKind.UserDefinedOperator or MethodKind.Conversion } op) Emit("CALLS", node, op);
                        break;
                    case ThrowStatementSyntax { Expression: BaseObjectCreationExpressionSyntax thrown }: Creation(thrown, model.GetSymbolInfo(thrown).Symbol, "THROWS"); break;
                    case ThrowExpressionSyntax { Expression: BaseObjectCreationExpressionSyntax thrown }: Creation(thrown, model.GetSymbolInfo(thrown).Symbol, "THROWS"); break;
                    case UsingDirectiveSyntax import: Emit("IMPORTS", import, model.GetSymbolInfo(import.Name).Symbol, "", import.Alias?.Name.Identifier.ValueText); break;
                    case BaseFieldDeclarationSyntax fields: Fields(fields); break;
                    case BaseTypeDeclarationSyntax type: Type(type); break;
                    case MethodDeclarationSyntax method: Method(method); break;
                    case PropertyDeclarationSyntax property: Overrides(property, model.GetDeclaredSymbol(property)); break;
                }
            }
            return o.ToString();
        }

        public static void Declare(StringBuilder o, string file, SyntaxNode node)
        {
            if (Kind(node) is { } kind) o.Append("K\t").Append(file).Append('\t').Append(Chain(node)).Append('\t').Append(kind).Append('\n');
        }

        static string Kind(SyntaxNode node) => node switch
        {
            ClassDeclarationSyntax _ => "class",
            StructDeclarationSyntax _ => "struct",
            InterfaceDeclarationSyntax _ => "interface",
            RecordDeclarationSyntax _ => "record",
            EnumDeclarationSyntax _ => "enum",
            DelegateDeclarationSyntax _ => "delegate",
            EnumMemberDeclarationSyntax _ => "enum_member",
            PropertyDeclarationSyntax _ => "property",
            IndexerDeclarationSyntax _ => "indexer",
            EventDeclarationSyntax _ => "event",
            VariableDeclaratorSyntax { Parent: { Parent: EventFieldDeclarationSyntax _ } } => "event",
            VariableDeclaratorSyntax { Parent: { Parent: FieldDeclarationSyntax f } } => f.Modifiers.Any(SyntaxKind.ConstKeyword) ? "const" : "field",
            ConstructorDeclarationSyntax _ => "constructor",
            DestructorDeclarationSyntax _ => "destructor",
            MethodDeclarationSyntax _ => "method",
            OperatorDeclarationSyntax _ => "operator",
            ConversionOperatorDeclarationSyntax _ => "operator",
            _ => null,
        };

        void Name(SimpleNameSyntax name)
        {
            if (name.IsVar || name.Parent is NameEqualsSyntax { Parent: UsingDirectiveSyntax }) return;
            var info = model.GetSymbolInfo(name);
            var symbol = info.Symbol ?? (info.CandidateReason == CandidateReason.MemberGroup ? info.CandidateSymbols.FirstOrDefault() : null);
            if (symbol == null || symbol is INamespaceSymbol) return;
            ExpressionSyntax whole = name;
            while (whole.Parent is MemberAccessExpressionSyntax m && m.Name == whole
                || whole.Parent is MemberBindingExpressionSyntax b && b.Name == whole
                || whole.Parent is QualifiedNameSyntax q && q.Right == whole) whole = (ExpressionSyntax)whole.Parent;
            if (symbol is IMethodSymbol method)
            {
                if (method.MethodKind == MethodKind.Constructor) { Emit("USAGE", name, method.ContainingType); return; }
                Emit(whole.Parent is InvocationExpressionSyntax call && call.Expression == whole ? "CALLS" : "CALL_REFERENCE", name, method);
                return;
            }
            Emit("USAGE", name, symbol);
            // Aufruf über ein Delegat-Feld: Das Ziel ist das Feld, der Code dahinter steht erst zur Laufzeit fest.
            if (whole.Parent is InvocationExpressionSyntax through && through.Expression == whole) Emit("CALLS", name, symbol);
            if ((symbol is IFieldSymbol || symbol is IPropertySymbol || symbol is IEventSymbol) && Written(whole)) Emit("WRITES", name, symbol);
        }

        static bool Written(ExpressionSyntax e) => e.Parent switch
        {
            AssignmentExpressionSyntax a => a.Left == e,
            PrefixUnaryExpressionSyntax p => p.IsKind(SyntaxKind.PreIncrementExpression) || p.IsKind(SyntaxKind.PreDecrementExpression),
            PostfixUnaryExpressionSyntax p => p.IsKind(SyntaxKind.PostIncrementExpression) || p.IsKind(SyntaxKind.PostDecrementExpression),
            ArgumentSyntax a => a.RefKindKeyword.IsKind(SyntaxKind.RefKeyword) || a.RefKindKeyword.IsKind(SyntaxKind.OutKeyword),
            _ => false,
        };

        void Creation(SyntaxNode at, ISymbol symbol, string kind = "CALLS")
        {
            if (!(symbol is IMethodSymbol ctor)) return;
            Emit(kind, at, ctor.IsImplicitlyDeclared || ctor.DeclaringSyntaxReferences.Length == 0 ? ctor.ContainingType : (ISymbol)ctor);
        }

        void Fields(BaseFieldDeclarationSyntax syntax)
        {
            foreach (var v in syntax.Declaration.Variables)
                o.Append("N\t").Append(file).Append('\t').Append(Chain(v)).Append('\t').Append(tree.GetLineSpan(syntax.Span).StartLinePosition.Line + 1)
                    .Append('\t').Append(Regex.Replace(syntax.Declaration.Type.ToString(), @"\s+", " ")).Append('\t')
                    .Append(syntax.Modifiers.Any(SyntaxKind.PublicKeyword) ? 1 : 0).Append('\n');
        }

        void Type(BaseTypeDeclarationSyntax syntax)
        {
            if (syntax.BaseList == null) return;
            foreach (var item in syntax.BaseList.Types)
                if (model.GetSymbolInfo(item.Type).Symbol is INamedTypeSymbol parent)
                    Emit(parent.TypeKind == TypeKind.Interface && syntax is not InterfaceDeclarationSyntax ? "IMPLEMENTS" : "INHERITS", syntax, parent, Chain(syntax));
        }

        void Method(MethodDeclarationSyntax syntax)
        {
            var symbol = model.GetDeclaredSymbol(syntax);
            Overrides(syntax, symbol);
            if (symbol != null && symbol.IsStatic && symbol.DeclaredAccessibility == Accessibility.Public && symbol.Parameters.Length == 0)
                o.Append("E\t").Append(file).Append('\t').Append(Chain(syntax)).Append('\n');
            if (symbol != null && CalledByUnity(symbol)) o.Append("U\t").Append(file).Append('\t').Append(Chain(syntax)).Append('\n');
        }

        void Overrides(MemberDeclarationSyntax syntax, ISymbol symbol)
        {
            if (symbol == null) return;
            var parent = (symbol as IMethodSymbol)?.OverriddenMethod ?? (ISymbol)(symbol as IPropertySymbol)?.OverriddenProperty;
            if (parent != null) Emit("OVERRIDE", syntax, parent, Chain(syntax));
            foreach (var face in symbol.ContainingType.AllInterfaces)
                foreach (var member in face.GetMembers(symbol.Name))
                    if (SymbolEqualityComparer.Default.Equals(symbol.ContainingType.FindImplementationForInterfaceMember(member), symbol))
                        Emit("OVERRIDE", syntax, member, Chain(syntax));
        }

        static readonly HashSet<string> Messages = new HashSet<string>((
            "Awake Start Update LateUpdate FixedUpdate OnEnable OnDisable OnDestroy OnValidate Reset OnGUI OnDrawGizmos OnDrawGizmosSelected " +
            "OnApplicationFocus OnApplicationPause OnApplicationQuit OnBecameVisible OnBecameInvisible OnAnimatorIK OnAnimatorMove " +
            "OnCollisionEnter OnCollisionStay OnCollisionExit OnCollisionEnter2D OnCollisionStay2D OnCollisionExit2D " +
            "OnTriggerEnter OnTriggerStay OnTriggerExit OnTriggerEnter2D OnTriggerStay2D OnTriggerExit2D OnControllerColliderHit OnJointBreak " +
            "OnParticleCollision OnParticleTrigger OnParticleSystemStopped OnParticleUpdateJobScheduled OnTransformChildrenChanged OnTransformParentChanged " +
            "OnBeforeTransformParentChanged OnRectTransformDimensionsChange OnCanvasGroupChanged OnCanvasHierarchyChanged OnDidApplyAnimationProperties " +
            "OnMouseDown OnMouseUp OnMouseUpAsButton OnMouseEnter OnMouseExit OnMouseOver OnMouseDrag " +
            "OnPreCull OnPreRender OnPostRender OnRenderImage OnRenderObject OnWillRenderObject OnAudioFilterRead").Split(' '));

        /// Aufrufer steht nicht im Projekt: Unity-Nachricht, Einstiegsattribut oder Überschreibung/Schnittstelle aus einer Bibliothek.
        static bool CalledByUnity(IMethodSymbol method)
        {
            for (var t = method.ContainingType.BaseType; t != null; t = t.BaseType)
            {
                var full = t.ToDisplayString();
                if ((full == "UnityEngine.MonoBehaviour" || full == "UnityEngine.ScriptableObject" || full == "UnityEditor.EditorWindow") && Messages.Contains(method.Name)) return true;
                if (full == "UnityEditor.AssetPostprocessor" && (method.Name.StartsWith("OnPreprocess") || method.Name.StartsWith("OnPostprocess"))) return true;
            }
            foreach (var a in method.GetAttributes())
            {
                var n = a.AttributeClass?.Name;
                if (n == "RuntimeInitializeOnLoadMethodAttribute" || n == "InitializeOnLoadMethodAttribute" || n == "MenuItem" || n == "MenuItemAttribute" ||
                    n == "PostProcessBuildAttribute" || n == "DidReloadScripts" || n == "ContextMenu" || n == "ContextMenuAttribute" || n == "OnOpenAssetAttribute") return true;
            }
            for (var p = method.OverriddenMethod; p != null; p = p.OverriddenMethod)
                if (p.DeclaringSyntaxReferences.Length == 0 && p.ContainingType.SpecialType != SpecialType.System_Object) return true;
            foreach (var face in method.ContainingType.AllInterfaces)
            {
                if (face.DeclaringSyntaxReferences.Length > 0) continue;
                foreach (var member in face.GetMembers(method.Name))
                    if (SymbolEqualityComparer.Default.Equals(method.ContainingType.FindImplementationForInterfaceMember(member), method)) return true;
            }
            return false;
        }

        void Emit(string kind, SyntaxNode at, ISymbol symbol, string source = null, string text = null)
        {
            if (symbol == null) return;
            if (symbol is IMethodSymbol m) symbol = m.ReducedFrom ?? m;
            symbol = symbol.OriginalDefinition;
            if (symbol is IMethodSymbol { AssociatedSymbol: { } owner }) symbol = owner;
            if (symbol is ILocalSymbol || symbol is IParameterSymbol || symbol is ITypeParameterSymbol || symbol is ILabelSymbol || symbol is IRangeVariableSymbol) return;
            if (symbol is IMethodSymbol { MethodKind: MethodKind.LocalFunction or MethodKind.AnonymousFunction }) return;
            if (symbol.ContainingType is { IsTupleType: true } or { IsAnonymousType: true }) return;
            var decl = Canonical(symbol);
            if (decl == null) return;
            source ??= Source(at);
            var line = tree.GetLineSpan(at.Span).StartLinePosition.Line + 1;
            var target = PathOf[decl.SyntaxTree] + "\t" + Chain(decl);
            if (!seen.Add(kind + source + "\t" + target)) return;
            o.Append("R\t").Append(kind).Append('\t').Append(file).Append('\t').Append(source).Append('\t').Append(target)
                .Append('\t').Append(line).Append('\t').Append(text ?? (symbol.Name == ".ctor" ? symbol.ContainingType.Name : symbol.Name)).Append('\n');
        }

        /// Bei Teilklassen gilt die Datei, die wie der Typ heißt, sonst die erste.
        static SyntaxNode Canonical(ISymbol symbol)
        {
            var all = symbol.DeclaringSyntaxReferences.Where(r => PathOf.ContainsKey(r.SyntaxTree)).ToList();
            if (all.Count == 0) return null;
            return (all.FirstOrDefault(r => Path.GetFileName(PathOf[r.SyntaxTree]) == symbol.Name + ".cs")
                ?? all.OrderBy(r => PathOf[r.SyntaxTree].Length).ThenBy(r => PathOf[r.SyntaxTree], StringComparer.Ordinal).First()).GetSyntax();
        }

        /// Innerstes umschließendes Mitglied; Attribute und Basislisten zählen zum Typ, using-Zeilen zur Datei.
        static string Source(SyntaxNode at)
        {
            for (var n = at; n != null; n = n.Parent)
            {
                if (n is VariableDeclaratorSyntax { Parent: { Parent: BaseFieldDeclarationSyntax } } v) return Chain(v);
                if (n is BaseFieldDeclarationSyntax f) return Chain(f.Declaration.Variables[0]);
                if (n is MemberDeclarationSyntax && !(n is NamespaceDeclarationSyntax) && !(n is GlobalStatementSyntax)) return Chain(n);
            }
            return "";
        }

        static string Chain(SyntaxNode node)
        {
            var names = new List<string>();
            for (var n = node; n != null; n = n.Parent)
                switch (n)
                {
                    case VariableDeclaratorSyntax { Parent: { Parent: BaseFieldDeclarationSyntax } } v: names.Add(v.Identifier.ValueText); break;
                    case MethodDeclarationSyntax m: names.Add(m.Identifier.ValueText); break;
                    case ConstructorDeclarationSyntax c: names.Add(c.Identifier.ValueText); break;
                    case DestructorDeclarationSyntax d: names.Add(d.Identifier.ValueText); break;
                    case PropertyDeclarationSyntax p: names.Add(p.Identifier.ValueText); break;
                    case EventDeclarationSyntax ev: names.Add(ev.Identifier.ValueText); break;
                    case EnumMemberDeclarationSyntax em: names.Add(em.Identifier.ValueText); break;
                    case OperatorDeclarationSyntax op: names.Add("operator" + op.OperatorToken.ValueText); break;
                    case ConversionOperatorDeclarationSyntax co: names.Add("operator " + co.Type); break;
                    case IndexerDeclarationSyntax _: names.Add("this"); break;
                    case DelegateDeclarationSyntax de: names.Add(de.Identifier.ValueText); break;
                    case BaseTypeDeclarationSyntax t: names.Add(t.Identifier.ValueText); break;
                }
            names.Reverse();
            return string.Join(".", names);
        }
    }
}
